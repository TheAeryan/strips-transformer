

(define (problem BW-rand-5)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5  - block)

(:init
(handempty)
(on b1 b2)
(ontable b2)
(ontable b3)
(ontable b4)
(ontable b5)
(clear b1)
(clear b3)
(clear b4)
(clear b5)
)

(:goal
(and
(on b1 b4)
(on b2 b1)
(on b3 b2)
(on b5 b3))
)
)


