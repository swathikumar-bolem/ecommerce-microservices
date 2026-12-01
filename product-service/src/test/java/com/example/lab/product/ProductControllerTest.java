package com.example.lab.product;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

class ProductControllerTest {

    private ProductRepo repo;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        repo = mock(ProductRepo.class);
        mvc = MockMvcBuilders
                .standaloneSetup(new ProductController(repo))
                .build();
    }

    private Product product(Long id, String name, int price) {
        Product p = new Product();
        p.id = id;
        p.name = name;
        p.priceCents = price;
        return p;
    }

    @Test
    void shouldReturnAllProducts() throws Exception {
        when(repo.findAll()).thenReturn(List.of(
                product(1L, "Laptop", 50000),
                product(2L, "Mouse", 1500)
        ));

        mvc.perform(get("/products"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2))
                .andExpect(jsonPath("$[0].name").value("Laptop"))
                .andExpect(jsonPath("$[0].priceCents").value(50000))
                .andExpect(jsonPath("$[1].name").value("Mouse"));

        verify(repo).findAll();
    }

    @Test
    void shouldReturnEmptyList() throws Exception {
        when(repo.findAll()).thenReturn(List.of());

        mvc.perform(get("/products"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(0));

        verify(repo).findAll();
    }

    @Test
    void shouldReturnProductById() throws Exception {
        when(repo.findById(1L)).thenReturn(
                Optional.of(product(1L, "Laptop", 50000))
        );

        mvc.perform(get("/products/1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(1))
                .andExpect(jsonPath("$.name").value("Laptop"))
                .andExpect(jsonPath("$.priceCents").value(50000));

        verify(repo).findById(1L);
    }

    @Test
    void shouldReturn404ForMissingProduct() throws Exception {
        when(repo.findById(999L)).thenReturn(Optional.empty());

        mvc.perform(get("/products/999"))
                .andExpect(status().isNotFound());

        verify(repo).findById(999L);
    }

    @Test
    void shouldCreateProductAndClearSuppliedId() throws Exception {
        when(repo.save(any(Product.class))).thenAnswer(invocation -> {
            Product submitted = invocation.getArgument(0);

            assertNull(submitted.id);
            assertEquals("Keyboard", submitted.name);
            assertEquals(2500, submitted.priceCents);

            return product(10L, submitted.name, submitted.priceCents);
        });

        mvc.perform(post("/products")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                        "id": 999,
                        "name": "Keyboard",
                        "priceCents": 2500
                    }
                    """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(10))
                .andExpect(jsonPath("$.name").value("Keyboard"))
                .andExpect(jsonPath("$.priceCents").value(2500));

        verify(repo).save(any(Product.class));
    }
}
